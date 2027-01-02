`timescale 1ns/1ps
module tb_signed_smoke;
    reg clk, rst_n;
    reg signed [23:0] sample_in;
    wire signed [24:0] extended, shifted;
    reg signed [23:0] pcm [0:1023];
    integer i, fd, errors, cycles;
    reg signed [24:0] prev_ext, prev_shift;

    signed_smoke dut (.clk(clk), .rst_n(rst_n), .sample_in(sample_in),
                      .extended(extended), .shifted(shifted));
    always #5 clk = ~clk;

    // Independent expected values, including negative odd numbers.
    task check_cycle;
        input reset_level;
        input signed [23:0] stimulus;
        input signed [24:0] expected_ext;
        input signed [24:0] expected_shift;
        begin
            @(negedge clk);
            rst_n = reset_level;
            sample_in = stimulus;
            #1;
            if (extended !== prev_ext || shifted !== prev_shift) begin
                $display("ERROR changed before rising edge at %0t", $time);
                errors = errors + 1;
            end
            @(posedge clk);
            #1; // Sample after the DUT's nonblocking updates.
            cycles = cycles + 1;
            $display("cycle=%0d t_ns=%0d rst_n=%b in=%0d ext=%0d half=%0d",
                     cycles, $time, rst_n, sample_in, extended, shifted);
            if (extended !== expected_ext || shifted !== expected_shift) begin
                $display("ERROR expected ext=%0d half=%0d", expected_ext, expected_shift);
                errors = errors + 1;
            end
            prev_ext = expected_ext;
            prev_shift = expected_shift;
        end
    endtask

    initial begin
        clk = 0;
        rst_n = 0;
        sample_in = 24'sd7;
        errors = 0;
        cycles = 0;
        prev_ext = 0;
        prev_shift = 0;

        $readmemh("../../test_vectors/e2e/sine440/pcm.mem", pcm, 0, 1023);
        fd = $fopen("pcm_signed.txt", "w");
        if (!fd) begin
            $display("FAIL");
            $finish;
        end
        for (i = 0; i < 1024; i = i + 1) begin
            if (^pcm[i] === 1'bx) errors = errors + 1;
            $fdisplay(fd, "%0d", $signed(pcm[i]));
        end
        $fclose(fd);
        if (pcm[0] !== 24'h000000 || pcm[1] !== 24'h075E42 ||
            pcm[55] !== 24'hFCA63C || $signed(pcm[55]) !== -24'sd219588 ||
            $signed(pcm[82]) !== -24'sd8388148 || pcm[1023] !== 24'h5913AC)
            errors = errors + 1;
        $display("MEM words=1024 addr55=%h signed=%0d addr82=%h signed=%0d",
                 pcm[55], $signed(pcm[55]), pcm[82], $signed(pcm[82]));

        @(posedge clk);
        #1;
        if (extended !== 0 || shifted !== 0) errors = errors + 1;
        $display("initial reset t_ns=%0d ext=%0d half=%0d", $time, extended, shifted);
        check_cycle(1, 7, 7, 3);
        check_cycle(1, -3, -3, -2);
        check_cycle(1, -1, -1, -1);
        check_cycle(1, 0, 0, 0);
        check_cycle(1, 24'h7FFFFF, 8388607, 4194303);
        check_cycle(1, 24'h800000, -8388608, -4194304);
        check_cycle(0, 9, 0, 0);
        check_cycle(1, pcm[1], 482882, 241441);
        check_cycle(1, pcm[55], -219588, -109794);
        check_cycle(1, pcm[56], -701941, -350971);
        #3; // Keep the final registered word visible through 109 ns.
        $display("cycles=%0d errors=%0d", cycles, errors);
        if (errors == 0 && cycles == 10) $display("PASS");
        else $display("FAIL");
        $finish;
    end

    initial begin
        #200;
        $display("FAIL");
        $finish;
    end
endmodule
